

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b3)
(ontable b3)
(ontable b4)
(on b5 b2)
(on b6 b5)
(on b7 b4)
(clear b1)
(clear b6)
(clear b7)
)

(:goal
(and
(on b3 b2)
(on b4 b5)
(on b5 b1)
(on b6 b3))
)
)


