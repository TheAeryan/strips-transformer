

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(on b1 b3)
(on b2 b1)
(ontable b3)
(on b4 b6)
(on b5 b2)
(ontable b6)
(ontable b7)
(clear b4)
(clear b5)
(clear b7)
)

(:goal
(and
(on b1 b4)
(on b2 b1)
(on b4 b6)
(on b5 b2)
(on b6 b3)
(on b7 b5))
)
)


