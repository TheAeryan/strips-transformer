

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b2)
(on b2 b4)
(on b3 b6)
(ontable b4)
(ontable b5)
(on b6 b1)
(ontable b7)
(clear b3)
(clear b5)
(clear b7)
)

(:goal
(and
(on b1 b3)
(on b4 b2)
(on b5 b7)
(on b6 b5))
)
)


